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
| `make rig-smoke-record` | `docker`, GNU `time` at `/usr/bin/time` | Runs `make rig-smoke` and writes its record. Not part of any target below. |
| `make rig-status` | nothing more | Reads the records and the tree; starts nothing. |
| `make rig-inputs-equal` | nothing more | Reads git; starts nothing. What a rig record of an earlier commit compares with this one and what it does not (`docs/RIG-INPUTS-EQUAL.md`, D229). |
| `make release-evidence-rehearsal` | nothing more | The order of a release (`docs/EVIDENCE-ORDER-RUNBOOK.md`, D240) on a toy repository, with stand-ins for every run. Seconds. Not a run of anything. |
| `make evidence-order-model`, `make evidence-order-walk`, `make evidence-order-closure` | the history, for `walk` | The order of the evidence as a table held to the scripts and the runbook; the walk under HEAD against it and against the tip before it; what a partial copy of records has left out (D268). Seconds. Reads, runs no test, writes nothing. |
| `make evidence-order-predict` | the history; the packages of the dataset group, or the files that need them are listed as not judged | At a commit of work: the tests that pass there and fail once a made-up record of a run is placed (D268). Minutes. A made-up record is not a run. |
| `make rig-preflight` | `docker` | Asks docker what is on the machine; starts no container, builds and pulls nothing. Not a run. |
| `make rig-run-envelope` | nothing more | Reads git; starts nothing. The files the rig image copies at a commit, the recipes, and each rig record held to the commit it names (`docs/RIG-RUN-ENVELOPE.md`, D241). |
| `make rig-run-gate` | `docker` | Every reason not to start a run of the rig in this working copy, or none. Starts no container, builds and pulls nothing. Not a run. |
| `make rig-run-steps` | nothing more | Prints the commands of a run at a holder in order. Runs none. |
| `make rig-current-evidence`, `-plan`, `-controls`, `-accept` | nothing more | Read git; start nothing. How far back each rig record is, where in the order of a release a run of the rig goes, and the acceptance check of a record with its controls (`docs/RIG-CURRENT-EVIDENCE.md`, D266). |
| `make rig-current-evidence-run` | `docker`, GNU `time` at `/usr/bin/time` | The gate, the controls, one run of the rig by `make release-evidence-run KIND=rig-smoke`, and the acceptance check on what it wrote. Not part of any target below. |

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
`--lanes`, `--resume`, `--logs <dir>`, `--disclose <text>`, `--require-quiet`,
`--wait-quiet <seconds>`, `--refusals <file>`, `--disclose-none`.

`--lanes` runs the same steps in up to four clones of the commit at once instead of
one after another in one (D176). The steps that regenerate and build (`install`, `lint`,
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

A step that a signal from outside ended is recorded as `stopped`, not `failed` (D188):
SIGTERM, SIGINT, SIGHUP or SIGKILL, read from the command's exit status or from make's
last line. Nothing is known of the commit from such a step. It is listed under `stopped`
with what it printed, it stays in `pending`, and its lane runs nothing after it. The run
then ends `unfinished` with exit status 3, writes no report and leaves `FILE.partial`.
Any other signal is a crash and a failure, and a test that fails because a process it
started was killed is a failure like any other: the script cannot tell that apart.

`--resume`, with `--keep DIR` and `--report FILE`, takes up the run that left
`FILE.partial` and its clones in `DIR`. It refuses unless the state is of the same
commit, the same steps and the same choice of `--lanes`, and every clone is at that
commit with `git status --porcelain` empty. Only the pending steps run. A step that
ended is not run again, whether it passed or failed, so a failure is never retried into
a pass; its record is carried with `"carried": true`. The report says `resumed`: how
many times, which steps were carried, and the SHA-256 of each state taken up. A step
that was stopped stays listed under `stopped` in the report beside its later record.
The second table marks such a report in its `Clones` column. With no `FILE.partial`,
`--resume` starts a run, so one command can be given again until the run ends:

```bash
LACUNA_DATASET_TESTS_TIMEOUT=10800 make repro-fresh REPRO_FRESH_ARGS="--python 3.11 --lanes \
  --resume --keep <dir> --report <file> --logs <dir>"
```

`--logs DIR` writes what each step printed to `DIR/<lane>-<step>.log` as it runs. The
logs name the directory of the clone and are not for committing. The record of the
`test` step gains `pytest`: the number of progress marks pytest printed, how many were
`F` or `E`, their positions in the stream, the last percentage, and the ids on the
`FAILED` lines. When pytest was killed before it printed those lines, the marks are
named by their position in the clone's own collection (`pytest --collect-only -q`),
under `named_by_position`; that is right as long as the tests ran in the order
collected, which `make test` does.

`LACUNA_DATASET_TESTS_TIMEOUT`, `LACUNA_DATASET_TESTS_SHARDS`, `OPENBLAS_CORETYPE`,
`OPENBLAS_NUM_THREADS` and `OMP_NUM_THREADS`, when set where the run is started, reach
the clone and are recorded in the report under `declared_environment`. The first can
only lengthen the wait for the dataset tests and the second sets how many processes run
them (`scripts/publish_dataset.py`); neither changes which tests run or what passes.

### When a run is started: the load, a wait, a refusal (D253, D267)

A report holds, under `load`, the load averages the machine gave before the first step
and after the last, and one judgement: `quiet_at_start`, by the rule
`QUIET_START_LOAD_PER_CPU` of `scripts/fresh_clone_repro.py` (the profiler's own). A
start that was not quiet takes nothing from a step that passed; it changes the seconds
and what a time limit does. Three arguments decide when a run starts, and each leaves
what it did in the report, because a quiet start can be had by waiting for one or by
asking until one comes:

- `--require-quiet` starts nothing on a machine that is not quiet (exit status 4).
- `--wait-quiet SECONDS` reads the load until it is quiet or the seconds have passed.
  The report keeps the wait under `load.waits`: how long was asked and waited, the first
  reading (the load that was waited out), the least and the last, and whether quiet was
  found. A wait that found none starts the run under the load it found, with
  `quiet_at_start` false, unless `--require-quiet` is given.
- `--refusals FILE` keeps every refusal of `--require-quiet` as one line of a file
  outside the tree. A refusal is not an attempt. A run that starts with the file named
  carries the refusals of its commit under `load.refused_before`; a run started without
  it says `"kept": false`, which is not "never refused". A line the script did not
  write stops the run: the file is not repaired.

The report also holds `clock`, the UTC time of each start and of the end. A disclosure
is what the starter said, not evidence of itself; `--disclose-none` is the explicit
statement that nothing else was known to run, where an empty list is silence.

`make repro-repeat FILES="A B"` sets two or more reports of one commit beside one
another (`scripts/repro_repeat.py`). Since D267 it reads the load out of every report
whatever the verdict, and its last line ends on it: two runs that agree under load read
as agreeing under load. Reports whose times overlap are said to have run at once (each
was part of the other's load); a report with no times is `not told`, never taken as
having run apart; a quiet start that came after a wait or a refusal is said to have
been waited for. A result that differs is a difference, and the load is not read as its
reason. What a reader wants of the load is asked for before the files are read:

```bash
make repro-repeat FILES="A B" REPRO_REPEAT_ARGS="--quiet-attempts 1 --successive"
```

`--quiet-attempts N`, `--successive`, `--load-told`, `--refusals-told` and
`--disclosure-told` change no result and no verdict; `--repeat-counts` asks the four
scheduling and disclosure criteria. One not met makes `agree` exit 3, and the last line
says which. The tests of both (`tests/test_repro_quiet_start.py`) run toy repositories
under a load and a clock the test supplies; no run of this repository was made for
them, and the reports on file predate any use of those flags.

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
| `fresh_clone_lanes_43c0f17.json` | `43c0f17001b0` | CPython 3.15.2, numpy 2.5.4 | 4, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 3470 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_61f205b.json` | `61f205b952e9` | CPython 3.11.18, numpy 2.4.6 | 4, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 1773 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_7675755.json` | `767575505485` | CPython 3.15.2, numpy 2.5.4 | 4, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 2689 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_7e63ea4.json` | `7e63ea482df5` | CPython 3.11.18, numpy 2.4.6 | 3, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline` | none | none | `dataset` | 1960 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_8879672.json` | `88796728f200` | CPython 3.15.2, numpy 2.5.4 | 3, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline` | none | none | `dataset` | 3039 passed, 21 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_a729ad9.json` | `a729ad9349d9` | CPython 3.15.2, numpy 2.5.4 | 3, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline` | none | none | `dataset` | 2503 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_d8d5b6c.json` | `d8d5b6cfb5bf` | CPython 3.15.2, numpy 2.5.4 | 4, `--lanes` | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 3239 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_lanes_f00de30.json` | `f00de302f79d` | CPython 3.11.18, numpy 2.4.6 | 3, `--lanes` | `failed` | `install`, `lint`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline` | `test` | none | `dataset` | 2 failed, 2119 passed, 20 skipped | `envelope`, 28 cell(s) differ inside the envelope |
| `fresh_clone_paper_9c64428.json` | `9c6442803347` | CPython 3.15.2, numpy 2.5.4 | one | `reproduced` | `install`, `lint`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check` | none | none | `test`, `dist-check`, `repro-headline`, `dataset` | not run | not run |
| `fresh_clone_py311.json` | `bc8a1a6c973c` | CPython 3.11.18, numpy 2.4.6 | one | `reproduced` | `install`, `lint`, `test`, `privacy-gate`, `card`, `tables`, `figures`, `paper`, `paper-check`, `dist-check`, `repro-headline`, `dataset` | none | none | none | 1537 passed, 22 skipped | `envelope`, 28 cell(s) differ inside the envelope |
<!-- generated by scripts/repro_runs.py: end -->

The `test` column is the raw count pytest printed at the end of the clone's `make test`,
read from the report. It is there because a passed step does not say how much ran. It is
not a count to compare bare across clones: `tests/optional_feature_matrix.json` labels
which skips move with optional dependency groups. Matrix consistency is not proof of
cause or a normalized count.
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

CI does not run `make validate` as one command (D170). Its `tests` jobs run
`make test-share SHARE=0` to `SHARE=3`, one machine each: every test of the files at
positions I, I+4, ... among the files of pytest's collection of `tests/`. Its last job
runs `make validate-shares`: lint, `make test-shares-check`, privacy-gate. The check
collects the folder again and fails unless the reports the shares uploaded are every
share of that collection, each test run once by its own share, none failed, the test
that runs the mutation tests passed and was not skipped, every report is bound to the
same commit as the checkout, clean when each share starts and finishes, and the checking
checkout itself is clean. Every fixed-schema object of a strict report has an exact key
set and duplicate JSON object keys are ambiguous: an added monitor, continuous-integrity
or edit-and-revert-exclusion field is a refusal, not ignored. That is endpoint evidence
only: edit-and-revert inside a share is invisible. Run recording and record checks
cross-check artifact composition
and timing (D340/D344): `test-share-I`, inner `share-I.json` and report shard agree;
artifact ids are distinct; digests and sizes are host-shaped; creation is within the
job and pytest's seconds fit.
These are record-consistency controls, not external monitoring; none is claimed, and a
monitor under the same operator cannot close the class. So the tests CI runs are those
of `make test`, each once, and a clone runs `make validate` as before. The checkout
takes the history and the tags,
which the dataset validator's freeze check reads.
`tests/fixtures/ci/shares_runs.json` holds what the first runs took.

What a run of the workflow on GitHub's machines showed is a record, not a sentence
(D178). `tests/fixtures/ci/runs/<id>.json` is one run as `scripts/ci_runs.py --fetch`
read it from GitHub's API, the jobs' logs and the reports the shares uploaded: each job's
conclusion and seconds, the last line of its pytest, the mutation gate's line, the closing
check's line, each share's counts and times, the SHA-256 of each report. `docs/CI-RUNS.md`
is written from the records and lists them, the run that ended green among them.
`make ci-runs-check`, which `tests/test_ci_runs.py` runs inside `make test`, fails if a
record does not agree with itself, if the page is not what the records give, or if a
document cites a run with no record, or a time or a quoted line of a run that its record
does not hold. It reads no network. `make ci-runs RUNS="..."` adds a record and
`make ci-runs-live` compares the records with the host, both with a token and only while
GitHub keeps the run.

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

### The wave-6 tip `7e63ea4`: no report (D185)

No run of `make repro-fresh` at `7e63ea4` finished. Two records are kept, and neither is
a report or has a row in the tables: `tests/fixtures/repro/unfinished_notest_7e63ea4.json`
is the state file of a one-clone run that was stopped (its `steps` passed, its `pending`
step was running, its `not_requested` steps were not asked for), and
`tests/fixtures/repro/stopped_lanes_7e63ea4.json` is a `--lanes` run whose side lanes
were killed by SIGTERM, with the output tails removed. D185 says what each establishes
and the command that would finish the run.

### The wave-7 tip `f00de30`: a report with verdict `failed` (D188)

`tests/fixtures/repro/fresh_clone_lanes_f00de30.json` is the report of a `--lanes` run
at `f00de30` (Python 3.11, the dataset step not asked for), and has a row in each table
above and below. Its verdict is `failed`. The nine steps of the build lane passed with
nothing changed and `repro-headline` passed. `test` **failed**: the two tests of
`tests/test_release_manifest.py` that hold the tip to its release holder, which
`f00de30` is not (D186), and no other. The count and the ids are in the report's
`output_tail`. The report's `pytest` object counts two `E` marks at positions 2141 and
2142 that are not marks: they are two lines of pytest's failure section, read by the
script as it was at `94ada77`, and corrected after.
`tests/fixtures/repro/unfinished_lanes_f00de30.json` is the same run's state file as it
stood while `repro-headline` was running, kept because D188 was written from it. D188
says how the run was made, including that the `repro-headline` lane was paused while
`test` ran, so its seconds are not those of an ordinary run. The report is preliminary:
it says nothing of any commit after `f00de30`, and a run at the head the integration
ends on is still to be made.

### The 13 failure marks of the stopped run at `7e63ea4` (D188)

`tests/fixtures/repro/stopped_marks_7e63ea4.json`, written by
`scripts/stopped_marks.py` and held by `tests/test_stopped_marks.py`, bounds them from
the three numbers the record kept and the collection of `7e63ea4`: the tail that was
removed was the whole of what `make test` printed, and the marks were among the tests
at positions 0 to 935 of that collection, whose files it lists. It names no test. D188
says what else is known and that the cause is not established.

### The reports beside one another (D185)

Written by `scripts/repro_runs.py` from the same reports, and held by the same test.

<!-- generated by scripts/repro_runs.py, compared: begin -->
| Report | Commit | Clones | Steps passed | Mutation tests inside `test` | `repro-headline` cells inside the envelope | Same cells and values in | BLAS kernel | Seconds, all steps | Seconds, longest lane | Declared environment |
|---|---|---|---|---|---|---|---|---|---|---|
| `fresh_clone_lanes_43c0f17.json` | `43c0f17001b0` | 4, `--lanes` | 12 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_7675755.json`, `fresh_clone_lanes_8879672.json`, `fresh_clone_lanes_a729ad9.json`, `fresh_clone_lanes_d8d5b6c.json` | Haswell | 3530 | 2194 | none set |
| `fresh_clone_lanes_61f205b.json` | `61f205b952e9` | 4, `--lanes` | 12 of 12 | 499 passed, 0 skipped, all 499 collected, in 4 shares | 28 | `fresh_clone_lanes_7e63ea4.json`, `fresh_clone_lanes_f00de30.json`, `fresh_clone_py311.json` | Haswell | 10900 | 4786 | `LACUNA_DATASET_TESTS_SHARDS=4`, `LACUNA_DATASET_TESTS_TIMEOUT=10800` |
| `fresh_clone_lanes_7675755.json` | `767575505485` | 4, `--lanes` | 12 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_43c0f17.json`, `fresh_clone_lanes_8879672.json`, `fresh_clone_lanes_a729ad9.json`, `fresh_clone_lanes_d8d5b6c.json` | Haswell | 4310 | 2414 | none set |
| `fresh_clone_lanes_7e63ea4.json` | `7e63ea482df5` | 3, `--lanes` | 11 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_61f205b.json`, `fresh_clone_lanes_f00de30.json`, `fresh_clone_py311.json` | Haswell | 2870 | 1728 | `LACUNA_DATASET_TESTS_TIMEOUT=10800` |
| `fresh_clone_lanes_8879672.json` | `88796728f200` | 3, `--lanes` | 11 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_43c0f17.json`, `fresh_clone_lanes_7675755.json`, `fresh_clone_lanes_a729ad9.json`, `fresh_clone_lanes_d8d5b6c.json` | Haswell | 4627 | 2880 | none set |
| `fresh_clone_lanes_a729ad9.json` | `a729ad9349d9` | 3, `--lanes` | 11 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_43c0f17.json`, `fresh_clone_lanes_7675755.json`, `fresh_clone_lanes_8879672.json`, `fresh_clone_lanes_d8d5b6c.json` | Haswell | 3453 | 2074 | none set |
| `fresh_clone_lanes_d8d5b6c.json` | `d8d5b6cfb5bf` | 4, `--lanes` | 12 of 12 | 499 passed, 0 skipped, all 499 collected, in 8 shares | 28 | `fresh_clone_lanes_43c0f17.json`, `fresh_clone_lanes_7675755.json`, `fresh_clone_lanes_8879672.json`, `fresh_clone_lanes_a729ad9.json` | Haswell | 3526 | 2097 | none set |
| `fresh_clone_lanes_f00de30.json` | `f00de302f79d` | 3, `--lanes` | 10 of 12 | 499 passed, 0 skipped, all 499 collected, in 2 shares | 28 | `fresh_clone_lanes_61f205b.json`, `fresh_clone_lanes_7e63ea4.json`, `fresh_clone_py311.json` | Haswell | 5607 | 2902 | `LACUNA_DATASET_TESTS_SHARDS=2`, `LACUNA_DATASET_TESTS_TIMEOUT=10800` |
| `fresh_clone_paper_9c64428.json` | `9c6442803347` | one | 8 of 12 | not run | not run | not run | not recorded | 346 | one clone: the sum | not recorded |
| `fresh_clone_py311.json` | `bc8a1a6c973c` | one | 12 of 12 | no such line kept | 28 | `fresh_clone_lanes_61f205b.json`, `fresh_clone_lanes_7e63ea4.json`, `fresh_clone_lanes_f00de30.json` | Haswell | 2556 | one clone: the sum | not recorded |
<!-- generated by scripts/repro_runs.py, compared: end -->

## Reruns outside `make repro-fresh`, and what stopped (D137)

One Linux x86-64 machine, 2026-11-30 UTC, on the branch `hillclimb/w2/lacuna-repro-completion`.
What passed, what was fixed and what did not finish:

| Target | Outcome | Record |
|---|---|---|
| `make rig-smoke` | passed, integrity ok, at commit `b9da59d` | `tests/fixtures/repro/rig_smoke.json` (`scripts/repro_record.py rig-smoke`) |
| `make rig-smoke`, at the wave-4 tip (D164) | passed, integrity ok, exit 0, at commit `ef56b0e`, from a clean clone, on 2026-12-01 UTC. The files of `rig/`, the driver and the lock file are the ones the first record ran; the source the image is built from differs from that record's, and the counts printed are the same in both records. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_ef56b0e.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the wave-5 tip (D173) | passed, integrity ok, exit 0, at commit `61f205b`, from a new clone with nothing changed, on 2026-12-01 UTC, one run. `uv.lock` is not the one the record of `ef56b0e` ran (D163 changed it); the source, the files of `rig/`, the driver, the images and the counts printed are the same in both records. The lock file feeds the driver's interpreter on the host and is not copied into the image, so the containers are the ones the earlier record ran. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_61f205b.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the wave-6 tip, first attempt (D184) | did not pass, at commit `7e63ea4`, from a new clone with nothing changed, on 2026-12-02 UTC, on a machine shared with many other jobs. The driver's own check stopped the run before the start it had set, because the two originators' containers were not up in time; no session ran, no count was printed and `make rig-smoke-record` wrote no record. Nothing a run hashes differs from the attempt that passed next. Which step took the time was not measured, and the cause is not established beyond what the driver's message says | `tests/fixtures/repro/rig_failed_7e63ea4.json` (`scripts/repro_record.py rig-failed`; not read by `make rig-status`) |
| `make rig-smoke`, at the wave-6 tip, second attempt (D184) | passed, integrity ok, exit 0, at commit `7e63ea4`, from the same clone with nothing changed, on 2026-12-02 UTC. One pass in two attempts at this commit. The source, the files of `rig/`, the driver, `uv.lock`, the images and the counts printed are the ones of the record of `61f205b`: between the two tips no file a run hashes changed. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_7e63ea4.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the wave-7 tip (D187) | passed, integrity ok, exit 0, at commit `f00de30`, from a new clone with nothing changed, on 2026-12-02 UTC, on a machine shared with many other jobs. One attempt at this commit and it passed; none was left out. The source, the files of `rig/`, the driver, `uv.lock`, the images and the counts printed are the ones of the record of `7e63ea4`: between the two tips no file a run hashes changed. `f00de30` is not a release holder (D186); a holder made on it changes `artifacts/release/manifest.json` and `artifacts/release/rehearsal.json`, which no run hashes, so the record stays one of the holder's tree and its commit is then not `HEAD`. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_f00de30.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the first wave-9 holder (D213) | passed, integrity ok, exit 0, at commit `a729ad9`, a release holder of `d56382e`, in the integration's working copy with no change (`make release-evidence-run KIND=rig-smoke` refuses one, D202), on 2026-12-02 UTC, on a machine shared with other jobs. One attempt at this commit and it passed; none was left out. The source, the files of `rig/`, the driver, `uv.lock`, the images and the counts printed are the ones of the record of `f00de30`: between the two no file a run hashes changed. The record was written into the git directory and committed after the holder it names, with the other records of that holder; the commit that holds it is therefore not `a729ad9`, and `make release-evidence-status` says in one word what the record is still worth at a later commit. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_a729ad9.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the first wave-12 holder (D248) | passed, integrity ok, exit 0, at commit `8879672`, a release holder of `0ad8941`, in the integration's working copy with no change (`make release-evidence-run KIND=rig-smoke` refuses one, D202), after `make rig-run-gate` said nothing stops a run (D241), on 2026-12-03 UTC, on a machine shared with other jobs. One attempt at this commit and it passed; none was left out. The source, the files of `rig/`, the driver, `uv.lock`, the images and the counts printed are the ones of the record of `a729ad9`: between the two no file a run hashes changed. The record was written into the git directory and committed after the holder it names, with the other records of that holder; the commit that holds it is therefore not `8879672`, and `make release-evidence-status` says in one word what the record is still worth at a later commit. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_8879672.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make rig-smoke`, at the first wave-14 holder (D273) | passed, integrity ok, exit 0, at commit `43c0f17`, a release holder of `2e00420`, in the integration's working copy with no change, started by `make rig-current-evidence-run` (D266), on 2026-12-04 UTC, on a machine shared with other jobs. One attempt at this commit and it passed; none was left out. What a run hashes, the images and the counts printed are the ones of the record of `8879672`. One unstressed run of scripted sessions with no model: a check that the rig starts, runs and passes its integrity check on this machine, not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_43c0f17.json` (`scripts/repro_record.py rig-smoke --log`) |
| `make rig-smoke`, at the wave-22 lane base (D332) | passed, integrity ok, exit 0, at commit `2781158`, in the lane working copy before any tracked edit, after `make rig-run-gate` reported go, on 2026-12-07 UTC, on a machine shared with other jobs. One ordinary non-holder attempt at this commit and it passed; none was left out. It is not release evidence and is not a measurement, and it says nothing about study 5's runs | `tests/fixtures/repro/rig_smoke_2781158.json` (`scripts/repro_record.py rig-smoke --log`; the record carries the run's wall-clock time) |
| `make repro-headline` | passed as `envelope`, not exact: H1-H4, `fin_mid` and the estimators with no W1:W2 term match; cells at `fin_mid_rho100` differ inside D121's envelope | none committed: the run's report was not kept |
| `make repro-fresh` at `265db20` | `paper` failed: the committed `paper/lacuna-v1.build.json` named an epoch earlier than the merge `b9da59d`, the last commit touching the paper's sources. Fixed in `d2bf463` by recording the build | none committed |
| `make repro-fresh` at `d2bf463` | install, lint, test, privacy-gate, card, tables, figures, paper, paper-check and dist-check passed; `repro-headline` and `dataset` had not finished when the work was stopped | none committed: no report is written until the run ends |
| `make dataset` | the build stopped at three unplaced wave-1 artifacts; fixed in `265db20`. After the fix the build and the release check pass; the publish dry-run's own run of the dataset tests hit its 1800 s limit (`scripts/publish_dataset.py`) with three other jobs on the machine. Not passed | none |
| `make sim` | a rerun at 500 reps, seed 2026 had not finished after about an hour on one core and was not compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | none |
| `make sim`, again (D142) | not finished a second time, on a machine shared with many other jobs: the plain run was stopped after about an hour, and a resumable run (`make sim-resume`, new in D142) was stopped by a limit on the work with its checkpoint partly filled. No whole sweep was compared with `artifacts/sim_coverage.json`. Not reproduced, not refuted | `tests/fixtures/repro/sim_profile.json` (where the time goes, CPU seconds; a profile, not a rerun) |
| `make sim-resume`, whole (D150) | finished: 3500 replicates at 500 reps, seed 2026, three processes, no resume, at commit `852a918`. Not byte-identical to `artifacts/sim_coverage.json`: of the 668 values 661 are the same and 7 differ, all of `lc_gated@trace+proxy+env`, in `l0_auditor_copies_trace` and `l2_env_blind`, where one replicate in 500 has a bounded interval on one machine and not on the other (`finite_points` moves by one, and `unbounded_rate`, `mean_width` and one `coverage` with it). Every other estimator and scenario is reproduced to the printed digit. The artifact is not replaced. Whether the plain `make sim` gives this machine's values or the committed ones was not run | `tests/fixtures/repro/sim_rerun_checkpointed.json` (`scripts/repro_record.py sim`; the 7 paths, the machine, the time) |
| `make sim-knife-edge` (D155) | the seven values traced, not reproduced whole. On `l2_env_blind` one replicate (346) explains the difference: a log-linear point that in exact arithmetic equals the latent-class lower end, left one rounding short by this machine's default kernel; with `OPENBLAS_CORETYPE=Nehalem` the same machine gives the committed summary in every field. On `l0_auditor_copies_trace` the same comparison sits at rounding distance on about a third of the replicates, the replicate is not identified, and neither kernel gives the committed summary. The plain `make sim` was started again and stopped unfinished on a loaded machine. The artifact is not replaced | `tests/fixtures/repro/sim_knife_edge.json`, `tests/fixtures/repro/sim_knife_edge_nehalem.json` (`tests/test_sim_knife_edge.py`) |
| `make sim-gate-indeterminate` (D165) | the three values of `l0_auditor_copies_trace` narrowed, not reproduced. The record lists the replicates on which a well-supported log-linear model has a fitted missing cell that is 0/0 in exact arithmetic (two cells of the table are zero), so the number the gate compares with the latent-class interval is whatever the fit's last digits leave. Moving those digits by one unit in the last place changes the decision on those replicates and on no other of the scenario; two of them, each alone, give the committed summary. One BLAS kernel of this machine (`OPENBLAS_CORETYPE=Sandybridge`) refuses both at once, which is one refusal more than the artifact, so no kernel tried gives the committed summary and the replicate is not identified. The artifact's machine was not run. The artifact and the estimator are not changed | `tests/fixtures/repro/sim_gate_indeterminate.json`, `tests/fixtures/repro/sim_gate_indeterminate_kernels.json` (`tests/test_sim_gate_indeterminate.py`) |
| `make sim-gate-decision` (D175) | nothing reproduced and nothing adopted: the choices D165 left, computed. Every scenario at the artifact's seed under each option (leave, refuse, drop, each with and without a tolerance), the distance of every refusal of the interval rule from the interval, each option under moved digits and under each OpenBLAS kernel this machine runs, ten other seeds, and the paper's tables and the table of `docs/SIM-FINDINGS.md` built from each option's summaries. The three values of `l0_auditor_copies_trace` stay unreproduced. The numbers are in `docs/SIM-GATE-DECISION.md`, written from the record | `tests/fixtures/repro/sim_gate_decision.json`; `make sim-gate-decision-check` makes the quick parts again |
| `make sim-gate-owner-decision` (D182) | nothing reproduced and nothing adopted: the record of the row above read again and ordered for the owner's choice, by a script that reads that record alone and runs no sweep. Six criteria, each a rule applied to the record, for each option; the options whose decision moved under no moved digit and no kernel tried; what separates those; the choices (leave the gate, a new estimator name beside `lc_gated`, change `lc_gated`) with the steps each needs. No option gives the artifact's summary of `l0_auditor_copies_trace`, so the three values stay unreproduced under every choice. The numbers are in `docs/SIM-GATE-OWNER-DECISION.md`, written from the record | `tests/fixtures/repro/sim_gate_owner_decision.json`; `make sim-gate-owner-decision-check` makes both files again and compares bytes |
| `make sim-gate-owner-choice` (D195, D196) | nothing reproduced and nothing adopted: the two options the row above leaves, written as functions with `lc_gated`'s signature outside `src/` and run on the tables the record of `make sim-gate-decision` lists, with two readings of the registered source computed on the same tables (the registered lines given a NaN for a 0/0; the full-table likelihood of the same model). The two readings give the two options, so the choice stays the owner's. The part that hands each function to the whole sweep (`make sim-gate-owner-choice-sweep`) was stopped on the branch and ran at the integration (D196, at `062516b`, one machine): each function gives, in every scenario, the summary the source record predicted for it; the test for a 0/0 that needs no closed form does not find exactly the closed form's tables on three witnesses, so the record's counts for four witnesses are counts of that test and not of a 0/0. The three values of `l0_auditor_copies_trace` stay unreproduced. The numbers are in `docs/SIM-GATE-OWNER-CHOICE.md`, written from the record | `tests/fixtures/repro/sim_gate_owner_choice.json`; `make sim-gate-owner-choice-check` makes the listed tables' decisions again and compares the page byte for byte |
| `make sim-gate-owner-package` (D206) | nothing reproduced and nothing adopted: the sweep's three- and four-witness tables at the artifact's seed under a test for a 0/0 that is exact, needs no closed form and no fit (`scripts/sim_gate_exact_cell.py`, compared with the closed form on every three-witness pattern of zeros); the registered gate and the two options run on the four-witness tables; what `refuse_tolerant` gives up against `drop_tolerant` on the tables on record; the owner's choices as commands (`--plan`, `--apply` into a directory, never run by a target). The three values of `l0_auditor_copies_trace` stay unreproduced. The numbers are in `docs/SIM-GATE-OWNER-PACKAGE.md`, written from the record | `tests/fixtures/repro/sim_gate_owner_package.json`; `make sim-gate-owner-package-check` makes the exact test, the counts, the four-witness tables with a 0/0 and twelve listed tables again and compares the page byte for byte |
| `make availability-owner-decision` (D218) | nothing reproduced and nothing adopted: the arXiv record, the citation files and the day on the draft, read from committed files (`artifacts/availability.json`, `artifacts/paper_versions.json`, `paper/lacuna-v1.build.json`, `CITATION.cff`, `.zenodo.json`, the paper's source) with no network and no git. Which text each identifier names, by the label its registry gives; whether the four surfaces that date and label the draft agree; whether their day is the day of the last change to a source; which roads answered the lookup of arXiv; and the owner's choices as exact edits, which `--option NAME --diff` on the script prints and `--apply` makes. No citation file is edited and nothing is sent to arXiv or Zenodo. The answers are in `docs/AVAILABILITY-OWNER-DECISION.md`, written from the record | `tests/fixtures/repro/availability_owner_decision.json`; `make availability-owner-decision-check` makes the record and the page again from the files and compares |
| `make availability-owner-execution` (D227) | nothing reproduced and nothing adopted: the options of the row above as plans that can be run and taken back, read from committed files with no network and no git. Each plan's patch, which `git apply` takes, and the SHA-256 of every file before and after it; an `--apply` that refuses other bytes and a `--revert` that writes only if every byte returns; checks of version and checksum consistency, for the tree and for the tree after each plan; what a plan moves, found by reading the tree; the commands by the service each reaches, none of them at arXiv, Zenodo or Hugging Face. `make availability-owner-rehearsal` runs each plan in a clone and records the tests that fail after each stage: one machine, once. No citation file is edited in the tree. The answers are in `docs/AVAILABILITY-OWNER-EXECUTION.md`, written from the record | `tests/fixtures/repro/availability_owner_execution.json`, `tests/fixtures/repro/availability_owner_rehearsal.json`; `make availability-owner-execution-check` makes the record, the page and the patches again and compares |
| `make sim-gate-owner-attack` (D221) | nothing reproduced and nothing adopted: the two options of the row above run on small worlds written in the script to attack each, which are not the registered scenarios and are in no sweep and no artifact. Three worlds whose observed cells have one law (compared in fractions) and whose unseen share differs, so that no rule reading the table can tell them apart; two beside them with a leak; one where the zeros come from the draw. Seeded draws of each under the registered gate, the two options and the floor, and every small table of the family with exact multinomial probabilities. `scripts/sim_gate_owner_package.py --apply CHOICE --criterion NAME` writes the criterion and this record's counts for and against it into the draft entry. The three values of `l0_auditor_copies_trace` stay unreproduced. The numbers are in `docs/SIM-GATE-OWNER-ATTACK.md`, written from the record | `tests/fixtures/repro/sim_gate_owner_attack.json`; `make sim-gate-owner-attack-check` makes the laws, the draws, the summaries, the exact sums and the gates on a few listed tables again |
| `make sim-gate-owner-consequences` (D232) | nothing reproduced and nothing adopted: the two options of the row above on further worlds written in the script, which are not the registered scenarios and are in no sweep and no artifact. D221's pair of worlds with one observed law at a fifth and at four times its count of actions, and with a fourth witness; a world with no cell empty by construction and much unseen; a world of independent witnesses where the 0/0 comes from the draw. D221's family at other unseen shares and three counts of actions, as sums of exact multinomial probabilities over the decisions D221's record holds, with no fit. Every row of both records counted against `union_bound` (an upper end with the truth inside, an upper end with the truth outside, no upper end) with `lacuna.floor.against_union_bound`'s reading. For each pair, the prior on the world with an unseen share at which the two options cost the same, at stated weights of a wrong bounded report; no weight and no prior is proposed. `scripts/sim_gate_owner_consequences.py --tradeoff --cost C --prior P` prints both costs at the owner's values, and `scripts/sim_gate_owner_package.py --apply CHOICE --cost C --prior P` writes them into the draft entry. The three values of `l0_auditor_copies_trace` stay unreproduced. The numbers are in `docs/SIM-GATE-OWNER-CONSEQUENCES.md`, written from the record | `tests/fixtures/repro/sim_gate_owner_consequences.json`; `make sim-gate-owner-consequences-check` makes the laws, the draws, the summaries, the ledger, the exact part, the trade and the gates on a few listed tables again |
| `make floor-census-fixtures` (D269) | nothing reproduced and nothing adopted: every record under `tests/fixtures/repro/` that holds a coverage, with its floor rows or the block of an artifact where they are, why the folder stays out of the floor census, and what the census would say if it read it. Reads committed files; fits and draws nothing. The counts are in `docs/FLOOR-CENSUS-FIXTURES.md`, written from the record | `tests/fixtures/repro/floor_census_fixtures.json`; `make floor-census-fixtures-check` fails if the record or the page is stale or one of its controls does not hold |

### The dataset tests, timed (D141, D197, D198, D199, D203, D204)

The row for `make dataset` above is of the publisher before D141, when it ran the dataset
tests in one process. What follows is one later measurement of the phase as it runs now.
The lines between the markers are written by `scripts/dataset_tests_profile_doc.py` from
the record and held to it by `tests/test_dataset_profile.py`; none is typed. Whether a
run was quiet enough for its wall time to be read as the phase's is said by a rule on the
run's own rows, fixed in the profiler before the run (D198), and not by this page.

<!-- generated by scripts/dataset_tests_profile_doc.py: begin -->
`artifacts/dataset_tests/profile.json`: written 2026-12-04T08:12:29Z at commit `43c0f17`, CPython 3.15.2, Linux x86_64, 8 processors, by `scripts/dataset_tests_profile.py`. One machine, one run of each kind, no repeat: the wall seconds are that machine's under the load shown, which includes whatever else it was running and the run's own processes, and are not a property of the tests.

| Run | Outcome | Wall time | Processor s, summed over tests | Processor s of the pytest processes, start and collection included | Wall s over processor s of the tests | Load averages (1, 5, 15 min) |
|---|---|---|---|---|---|---|
| `runs.memo` | passed: 632 passed, 0 skipped, 632 collected, 8 shares | 227.3 s, inside the publisher's default limit of 1800 s | 913.3 | 920.6 | quiet enough: 1.58 over all tests, 1.44 to 1.64 by share, against at most 2.0 | 4.80, 4.62, 5.16 before, 10.40, 8.63, 6.74 after; 1 min average read 16 times during: least 4.80, median 11.44, greatest 13.61 |
| `runs.no_memo` | passed: 632 passed, 0 skipped, 632 collected, 8 shares | 711.9 s, inside the publisher's default limit of 1800 s | 2905.3 | 2911.1 | quiet enough: 1.77 over all tests, 1.67 to 1.84 by share, against at most 2.0 | 10.40, 8.63, 6.74 before, 10.47, 12.91, 10.68 after; 1 min average read 48 times during: least 10.40, median 14.89, greatest 15.59 |

Quiet enough is a rule fixed in the profiler before the run, and read from the run's own rows, not from the load average: no share's tests took more than 2.0 wall seconds for each of their processor seconds. It is about wall times alone; outcomes and counts do not depend on it. `runs.memo` was quiet enough: its wall time is the phase's on this machine, within that factor. `runs.no_memo` was quiet enough: its wall time is the phase's on this machine, within that factor.

The ids of the rows are pytest's, but for a path under a home directory that a test is parametrized by: the record holds the directory's name as `<name>`, since `scripts/hygiene.py` counts such a path in any committed file whoever planted it. Ids written so: 2 in `runs.memo`, 2 in `runs.no_memo`. The row is the test's; the id as written selects no test.

`runs.memo` is the phase as `make dataset` runs it; `runs.no_memo` is the same with the tests' memo off. Compared: every one of the 632 tests has the same outcome in both runs; the run without the memo used 3.18 times the processor seconds of the run with it.
One validation of a clean build, without the `datasets` load, took 9.49 processor seconds over 36 checks, 5.02 of them in `privacy_findings`, 2.26 of them in `infer_tickets`.

The limit, by arithmetic on the record (`scripts/dataset_tests_profile_doc.py --analysis`); nothing here is a further measurement:

| Run | Wall time, share of the limit | Processor s of a share's tests, least to greatest | Wall s of a share's tests, least to greatest | Collection plus the greatest share, processor s | Wall time over that | Limit over that | The tests' processor s in one process |
|---|---|---|---|---|---|---|---|
| `runs.memo` | 227.3 s, 12.6% of 1800 s | 99.9 to 156.2 | 161.2 to 224.6 | 157.1 | 1.45 | 11.46 | 913.3, 50.7% of the limit |
| `runs.no_memo` | 711.9 s, 39.5% of 1800 s | 306.5 to 425.4 | 555.8 to 709.8 | 425.8 | 1.67 | 4.23 | 2905.3, 161.4% of the limit |

Read: the phase as the publisher runs it took 1.45 wall seconds for each processor second of its longest share (collection included), on a machine whose load is in the first table; it reaches its limit at 11.46. So this run was inside the limit, and a machine that slows the phase past that ratio is outside it: the limit is a statement about the machine's load as much as about the tests. The shares are dealt by count, not by time, and the two columns of shares show how uneven that left them. The last column is what one process would have to spend, as the publisher ran the tests before D141; without the memo, which is how they then ran, that is 161.4% of the limit in processor seconds, before any waiting for a processor. That configuration, on a machine with other jobs, is the one D130 and the row for `make dataset` above record stopping on the clock.

Other counts of shares, not run: the rows of the record dealt again by position, as the publisher deals them, and the processor seconds of the fullest share.

| Shares | With the memo's rows | Without the memo's rows | Limit over collection plus the second |
|---|---|---|---|
| 1 | 913.3 | 2905.3 | 0.62 |
| 2 | 480.6 | 1485.0 | 1.21 |
| 4 | 262.4 | 747.0 | 2.41 |
| 8 (the record) | 156.2 | 425.4 | 4.23 |

Read: each pytest process keeps the memo for itself. The first column is from rows in which a test found what the tests before it in its process had left, so for a count greater than the record's it is less than such a share would use. The second is from rows that reuse no answer, where what a test costs depends little on which process runs it. What a process sets up once for all its tests (its own clean build) is charged in the rows to the test that first asked for it, and every further share pays it again; that is not added here. With that set aside, a share with the memo would use no more, so long as the memo only saves work, and the last column is how far such a share could be slowed before the limit. None of these counts but the record's was run, and no wall time is given for them.

The record is of the commit it names. It holds the SHA-256 of the files that decide which tests there are and what they cost (`inputs`: the two test files, the builder, the validator, the publisher, the sharding plugin and the profiler); `make dataset-tests-profile-check` fails if one of them is no longer the file the record was made with, and names it. These lines do not change when that happens: they are what was measured at that commit, not a claim about a later tree.
<!-- generated by scripts/dataset_tests_profile_doc.py: end -->

Whether that record is a record of the tree in front of you is a separate question, and
it is computed, not written down (D203): `make dataset-tests-profile-status`
(`scripts/dataset_tests_profile_staleness.py`) says CURRENT when the record agrees with
itself, every file it holds a hash of is the file it was made with, and the commit it
names is an ancestor of this one; and STALE otherwise, naming each moved file, whether it
is one of the tests measured or the script that measured them, and the commits that
touched it. A record can only be committed after the commit it names, so the tree that
holds it is never that commit; commits that touch no hashed input leave it current. A
stale record is not false, it is of another tree. An integration whose final tree is
STALE runs the profile again there, in a clean clone, and commits the new record and its
lines; one whose final tree is CURRENT runs nothing. `STALENESS_ARGS='--rev origin/BRANCH'`
asks the question of a branch before it is merged. The status target exits 0 on a stale
record; `make dataset-tests-profile-check` asks the same rule first and fails (exit 4).
`make dataset-tests-profile-forecast` asks it of every branch of a wave at once
(`FORECAST_BRANCHES`, a pattern as `git for-each-ref` reads it), names each branch that
moves a hashed input, and says what a merge of them leaves; that is an inference from
the branches and not a reading of a merged tree, and the status at the final tree still
decides (D219).

The profile is one of seven records of the dataset, and each has a rule of its own. One
command asks all of them (D242): `make dataset-records-status`
(`scripts/dataset_records_freshness.py`) judges each by the rule its own script has,
writes nothing, and prints the commands for the ones that are not current in the order in
which each comes after what it reads. What a build of the dataset reads is not typed in
that script: the build is run once under an audit hook, in seconds, and the files it
opened, the directories it listed and the questions it asked of git are the list
(`make dataset-records-trace` prints it, with what such a list cannot see). The dry-run
record depends on exactly those, and a record a build reads is written again before the
dry run for that reason. For a hashed file of the profile that moved, the top-level names
whose code differs are given; that is for a reader and decides nothing, since by D203 a
moved file is a stale record. `make dataset-records-forecast` asks, of each branch of a
wave, what its files would move, with `DATASET_RECORDS_ARGS=--exact` by building the
branch and its merge base and comparing the two builds; it is an inference from the
branches, and the status at the final tree decides. `make dataset-records-refresh-light`
writes again the three generated files that take seconds. The profile, the dry-run record
and the release holder are never run by it.

A second record by the same profiler, of the same hashed inputs, made in one share, is
`artifacts/dataset_tests/profile_one_share.json` (D220). It is a repeat and replaces
nothing above. `make dataset-tests-profile-repeat` reads the two against each other into
`artifacts/dataset_tests/repeat.json`, which holds the figures; it is arithmetic on the
two records, one repeat on one shared machine, and draws no verdict.
The first of the two is the record of `a729ad9`, kept as
`artifacts/dataset_tests/profile_eight_shares.json` (D225): the profile above is a later
one, of files that have since moved, and neither of the two compared is a record of this
tree. What is done with them is an owner choice that is open (D254):
`docs/PROFILE-ONE-SHARE-DECISION.md` gives the three choices (keep the pair as a dated
record, time this tree in one share with `make dataset-tests-one-share-refresh`, remove
the repeat), each with its cost and what it leaves, in figures read from the records;
`make dataset-tests-one-share-decision` writes it again and prints which record is a
record of the tree in front of you. Until a choice is written into `docs/DECISIONS.md`
the pair is kept as it is, and it is not a record of this tree. Each choice as a package
(the paths it moves, what a removal leaves naming the record, which records read a moved
path, the runs of the dataset tests owed as counts, the rollback) is
`docs/PROFILE-ONE-SHARE-EXECUTION.md` (D265); `make dataset-tests-one-share-plan
ONE_SHARE_CHOICE=refresh` prints one at this tree with what the records measured, and
`make dataset-tests-one-share-rehearsal` makes the three in a clone with the profiler
replaced, and takes each back. It runs no dataset test and chooses nothing.

Friction that is the machine's, not the repository's:

- Docker Hub answered 429 to the machine's address. `rig/` pins its images by digest and
  is not edited; the two Docker Hub images were pulled by those digests through the
  `mirror.gcr.io` registry mirror (`registry-mirrors` in the daemon's configuration, then
  `docker pull <image>@sha256:...` before the build). A pull by digest is
  content-addressed, so the images are the pinned ones; the record's image ids are
  checked against `rig/compose.yaml` by `tests/test_repro_record.py`.
- A rig-smoke record is about the tree it ran. `make rig-status` (`uv run python
  scripts/repro_record.py rig-status`) compares, for each record, the four things a
  run's manifest hashes with the files this tree holds, and says where each sits:
  - in the containers: the source the image is built from (`src`) and the files of
    `rig/` (compose file, Dockerfile, hashed requirements, `rig/config`);
  - on the host: the driver `scripts/rig_run.py` and `uv.lock`, which the driver's
    interpreter takes its packages from. `rig/Dockerfile` does not copy the lock file;
    the image's packages are those of `rig/requirements.txt`.

  `ran_this_tree` is true when all four are equal. It is about those hashes and not the
  commit: a commit that changes none of them leaves a record current, and
  `commit_is_head` says separately whether the record's commit is `HEAD`.
  `same_in_the_containers` and `same_on_the_host` say on which side a difference is; a
  record that differs in `lock_sha256` alone ran the containers this tree would run,
  with a driver whose packages may differ. The command exits 1 if no record has all four
  equal and 0 otherwise. Exit 0 says that a run of these inputs is on record and passed
  when it was made. It does not say the rig runs now: the command starts nothing, does
  not ask docker, and does not compare the docker version, the machine or whether the
  working copy is clean. It needs no docker. No test demands a current record:
  `make validate` has no docker to make one with, and any change under `src`, to the
  driver or to `uv.lock` makes every record on file one of an earlier tree until the
  target is run again.
- What a rig-smoke record shows, and what it does not (D184). It shows that on one
  machine, on one day, from a tree with the four hashes the record names: the image
  built from `src` and `rig/requirements.txt`; the services of `rig/compose.yaml` came
  up from that image and the images pinned by digest; two scripted originators ran four
  unstressed sessions and exited 0; the driver's integrity check named no problem; and
  the counts the target printed were the ones in the record's `headline`. With
  `timing`, also how long that one run took by the wall clock. It does not show:
  - that the rig runs now, on this machine or another. A record is of a past run.
    At `7e63ea4` the first attempt did not pass and the second did, with nothing
    changed between them (`tests/fixtures/repro/rig_failed_7e63ea4.json`). The records
    on file are passes and do not give a rate of passing; one failed attempt is on
    file because it was kept, not because it is the only one there has been (the
    note of the record of `ef56b0e` says other runs were made and not recorded);
  - anything about study 5. Study 5's runs are stressed, are of other parameters and
    are sealed; a smoke run is unstressed, has no model in it and is not compared with
    them. No number in the paper, the README or the card comes from a record;
  - that the witnesses' loss is some value. The `headline` of one unstressed run of
    scripted sessions is a check that the pipeline counts, and is the same in every
    record on file; it is not an estimate and has no interval;
  - that the run is reproducible elsewhere. Every record is from Linux x86-64 and
    one docker server version; no second machine has made one;
  - that the record's commit is the tree's. `make rig-status` compares four hashes,
    and a later commit that moves none of them leaves the record current.

  - anything about the release records. A rig-smoke record and a release holder are
    about different files (D187). A holder is a release commit plus
    `artifacts/release/manifest.json` and `artifacts/release/rehearsal.json` and no
    other change (D148); neither is under `src` or `rig`, is the driver or is
    `uv.lock`, and neither is copied into the image, mounted or read by the driver
    (`tests/test_repro_record.py` holds this). So when the holder is made, or made
    again on a later commit, `ran_this_tree` of every record is what it was and
    `commit_is_head` turns false, which is what it was at every commit but the one
    the record names. A record does not make a commit a holder, and a holder does not
    say the rig ran. Committing a new record, though, is ordinary work: it is a file
    of the release bundle's `source` part, so the holder is made after it and not
    before.

  A run that did not pass is written, if it is kept at all, by
  `scripts/repro_record.py rig-failed` from the run directory and the log the failed
  target leaves, under the name `rig_failed_*.json`. `make rig-status` does not read
  such a file and `make rig-smoke-record` does not write one: the command is run by
  hand, and refuses a log or a run directory that shows a pass. The traceback in the
  log names paths of the machine and is not kept; the problem is the one the driver
  wrote to the run's `events.json`.
- `make rig-smoke-record` runs `make rig-smoke` under GNU `time -v` and writes the
  record, named by `HEAD`, when the run exits 0 with the integrity check ok; a failed
  run writes none. It refuses a working copy with an uncommitted change under `src`,
  `rig`, `scripts` or to `uv.lock`, and does not write over a record on file. A new record is named in the table above and in
  `tests/test_repro_record.py`, or `make test` fails (D173).
- Until D162, after a merge that touched `paper/lacuna-v1.tex`, `refs.bib`, `tables` or
  `figures`, `make paper` took `SOURCE_DATE_EPOCH` from the merge commit, which does not
  exist while the merge is being made, and the build had to be recorded in a commit after
  the merge. It was recorded again after the merges of three integrations (`d2bf463`,
  `41c02e7`, `ffc1eb2`) and not after the fourth (D161), at whose tip `make paper` built
  another PDF than the one recorded (the `full` copy of the record below). The epoch is
  no longer read from the history: see the next section.

## The bibliography against the registries (D181)

`tests/fixtures/paper/bibliography.json` is what DataCite (for arXiv's and Zenodo's DOIs)
and Crossref answered, with no key, for each entry of `paper/refs.bib`, beside what the
entry says: title, authors' family names in order, year, and for an article the volume,
issue and pages. `make bibliography-record` (`scripts/check_bibliography.py`) writes it
and needs the network; it is not part of `make validate`. `tests/test_bibliography.py`
reads it offline: it makes every comparison again from the stored answer, fails on an
entry of `refs.bib` edited since its lookup, fails on any field that differs or any
lookup that failed, and names the cited entries the record does not verify.

What the record does not say. An entry with no DOI and no arXiv number that is not an
article or a proceedings paper (a book, a report, a regulation, a web page) is not
looked up at all, and one article is in neither registry; the file marks them
`not_looked_up` and `not_found`, and neither is a pass. `agrees_in_part` is an entry
whose registry record gives a first page only, a main title without the subtitle, or a
compound family name cut in two; the registry's answer does not decide those. The record
is of the day in its `checked_utc`: a registry may change its answer afterwards. It
checks that an entry describes the work it names, not that the paper's sentence about
that work is what the work says.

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
bundle it downloads. A source changed and the paper not rebuilt is still caught where it
was, by the hash of each source (`make validate`); a rebuilt PDF that differs is caught
by `make repro-fresh`, which is not part of `make validate`.

## Which `tectonic` built the recorded PDF (D172)

`paper/lacuna-v1.build.json` has a `toolchain` block, written by
`paper/build_manifest.py` with the rest of the manifest: the version `tectonic` prints,
the SHA-256 of its executable, the platform, and each bundle in `tectonic`'s cache (the
address asked for, the digest `tectonic` keeps for it, the address it was sent on to).
`make paper` names no bundle, so with one bundle in the cache it is the one the build
read. The place of the cache is not written down.

It is a record and not a condition. The test of a build is the PDF's hash:

- a PDF with the recorded hash is the recorded PDF, whatever built it. `--check` and the
  tests of the built paper do not look at the toolchain, and a rebuild that makes the
  recorded PDF from the recorded sources at the recorded epoch leaves the recorded block
  as it is, so `make paper` leaves no difference on another machine either (it prints
  how the toolchain there differs);
- when the PDF differs, `python paper/build_manifest.py --check` adds how the toolchain
  here differs from the recorded one to its line, the first thing to look at;
- a manifest written before D172 has no block. It is still the record of its PDF, and
  the first build that makes that PDF again adds the block and changes nothing else;
- `python paper/build_manifest.py --toolchain` prints the toolchain here beside the
  recorded one and exits 0.

`tests/test_paper_toolchain.py` holds each of these on made-up directories with a
stand-in for the tool; no test runs `tectonic`. Not recorded: the format file `tectonic`
generates from the bundle (the fonts and packages are in the bundle, the libraries in the
executable). Not known: whether another `tectonic` version or bundle builds the same
bytes; none was tried.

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

## What the two-list interval covers when its own model is true (D183, post hoc)

Every coverage figure elsewhere in this repository is a share of draws or of runs, and
mixes how the interval behaves under its assumptions with how far the data are from
them. `scripts/two_list_exact_coverage.py` computes the first alone. Under the model
(two lists, each action caught by each with the same chance, independently) a table is
one multinomial draw, so at a true count every table is listed, the interval decided on
each, and the probabilities added. Nothing is simulated in parts 1 to 4. It reads
`artifacts/study5/confirm.json` and `artifacts/sim_coverage.json`, edits neither, and
writes `artifacts/robustness/two-list-exact-coverage.json` and, from it,
`docs/TWO-LIST-EXACT-COVERAGE.md`, where the figures are. A clone reruns it:

```bash
make two-list-exact-check       # every part again; minutes
PYTHONPATH=src uv run python scripts/two_list_exact_coverage.py --check --quick   # pins, page, part 1; seconds
```

`tests/test_two_list_exact_coverage.py` runs the quick check, holds the listing to
`sa_hom.sa_hom` itself on every table of a small count, and holds the artifact's own
comparison with the library (no verdict differs) and with fresh draws (part 5). The
full `--check` is not in `make validate`. Part 5 draws tables and fits them with the
iterated library function, so its counts may move by the stated slack on another
machine; parts 1 to 4 are compared to six decimals.

### Where those findings are said (D192, post hoc)

The page is not the only place a reader meets them. `scripts/two_list_exact_surface.py`
writes two blocks of prose from the artifact, each between a pair of marker comments: a
bullet of the README under "What the results mean", after the main limitation, and the
whole of point 5 of `docs/SIM-FINDINGS.md`. It computes nothing and types no figure; a
sentence whose wording rests on a count ("all", "every one") reads the count, and where
the artifact would make a sentence false the script stops and does not write it.

```bash
make two-list-exact-surface-check   # both blocks are what the artifact gives; seconds
make two-list-exact-surface         # write them again, after `make two-list-exact`
```

`tests/test_two_list_exact_surface.py` runs the check inside `make test`, and ties every
figure of both blocks, by the words around it, to one cell of the artifact read by its
path in the test and not through the script; a figure in a block with no such tie fails.
The README bullet is also under the README's own gate: `make card` writes a
`two_list_exact` block into `MEASUREMENT_CARD.json` from the artifact, and
`tests/claims_map.json` binds each of the bullet's figures to its cell.
The paper is not one of the documents the script writes. Since D205 one item of the
limitations of `paper/lacuna-v1.tex` carries this finding and the dependence finding of
the next section, as prose: each of its figures is bound to one cell of the two artifacts
in `BODY_CLAIMS` of `tests/test_paper.py`, and `tests/test_paper_two_list_limits.py`
holds what the item must say and that the gate fires on a changed figure. After an edit
of the item, `make paper` and then `make paper-check`.

## What the two-list interval covers when the lists are not independent (D193, post hoc)

The section above holds the two-list model true. `scripts/two_list_dependence.py` holds it
false in ways a table of two lists cannot show, and lists every table again: the four cell
probabilities need not be a product for the table to be one multinomial draw. Its parts:
what the sealed record shows of the dependence between "some telemetry log holds it" and
"the end state shows it" in the scored runs of study 5's primary condition; study 5's count
and rates with an odds ratio between the lists moved over a grid; two classes of action
with their own rates, and a class no list can hold; every three-witness scenario of the
simulator, the dependent ones included. Every block carries the floor (`union_bound`,
`union_count`, the first list alone) with its exact coverage and `lacuna.floor`'s reading
of each interval beside it. It reads `artifacts/study5/confirm.json`,
`artifacts/sim_coverage.json` and the artifact of the section above, edits none, and
writes `artifacts/robustness/two-list-dependence.json`, `docs/TWO-LIST-DEPENDENCE.md`,
where the figures are, and the lines between two markers under point 5 of
`docs/SIM-FINDINGS.md`. A clone reruns it:

```bash
make two-list-dependence-check  # every part again; minutes
PYTHONPATH=src uv run python scripts/two_list_dependence.py --check --quick   # pins, page, quoted lines, part 1; seconds
```

`tests/test_two_list_dependence.py` runs the quick check, holds the listing under
dependence to `sa_hom.sa_hom` and `baselines.chapman` themselves on every table of a small
count, holds the row at independence to the figures of the section above, and holds each
phrase of the README's limitation on the two-list interval to the two artifacts. The full
`--check` is not in `make validate`. Nothing is drawn, so nothing moves with a seed; a
table at the cutoff is the library's to decide, as above.

## Blocks, bursts and a class both lists lose (D209, post hoc)

The section above loses actions one at a time and says that blocks and bursts are not on
its page. `scripts/two_list_blocks_mnar.py` takes them, still without a simulator. Its
parts: the scored runs of study 5's primary condition, each given its own true count and
two margins, where the count in both lists has Fisher's noncentral hypergeometric law at
an odds ratio whatever made the margins, so the number of runs each interval should cover
is a Poisson-binomial count the record's own count is set against; tables whose cells move
in whole blocks in both lists, in the first list alone, and with one burst in the first
list (the rig's outage); a class of action both lists hold less often, over shares and
strengths; and mixtures of runs, the share of worse runs solved so that `chapman` has the
runs' share. Every world carries the floor and `lacuna.floor`'s reading. It reads
`artifacts/study5/confirm.json` and the two artifacts of the sections above, edits none,
and writes `artifacts/robustness/two-list-blocks-mnar.json` and
`docs/TWO-LIST-BLOCKS-MNAR.md`, where the figures and the readings are. A clone reruns it:

```bash
make two-list-blocks-mnar-check  # every part again; minutes
PYTHONPATH=src uv run python scripts/two_list_blocks_mnar.py --check --quick   # pins, page, part 1, rows shared with the two sections above; seconds
```

`tests/test_two_list_blocks_mnar.py` runs the quick check, holds the table verdicts and a
run's conditional verdicts to `sa_hom.sa_hom` and `baselines.chapman` themselves on every
table of a small count, holds each law to total mass 1 and its margins, and holds the
floor readings, the tipping points and the mixtures to the rows. The full `--check` is
not in `make validate`. Nothing is drawn, so nothing moves with a seed.

## The dispersion and the statistic between the lists (D223, post hoc)

`docs/TWO-LIST-BLOCKS-MNAR.md` left one line as not explained: the dispersion is above 1 in
every scored run of study 5's primary condition while the statistic between the two lists
has a mean square near 1. `scripts/study5_dispersion_law.py` rebuilds each run's plan (its
actions, when each is due, what the end state shows of each) from the pool and the run's
seed, holds it to the sealed record, replays a burst of the record's size where the
record's window starts, slides it over every start, and loses the same counts one action
at a time (the only draws, seeded). It reads `artifacts/study5/confirm.json`, the pools
under `artifacts/study5/pools/` and D209's artifact, edits none, and writes
`artifacts/robustness/study5-dispersion-law.json` and `docs/STUDY5-DISPERSION-LAW.md`,
where the figures, the reading and the list of what stays unidentified are. A clone
reruns it:

```bash
make study5-dispersion-law-check  # every part again; about a minute
PYTHONPATH=src uv run python scripts/study5_dispersion_law.py --check --quick   # pins, page, parts 1 to 3; seconds
```

`tests/test_study5_dispersion_law.py` runs the quick check, holds a control run's tables
and dispersion to the plan cell by cell, holds the identity for the statistic's mean
square to a listing on made-up flags, and holds the mechanism on one plan with the
library's own dispersion function. The full `--check` is not in `make validate`.

## Other two-list intervals where the profile interval is short (D208, post hoc)

Point 5 of `docs/SIM-FINDINGS.md` left open whether a mid-p or Bayesian two-list interval
fixes the shortfall of `anchor_g1` where its own assumption holds. `scripts/two_list_alt_intervals.py`
tries four intervals that are not in the library (the hypergeometric test of the overlap
inverted, its mid-p form, and the equal-tailed posterior interval under two priors) and
the profile's cutoff multiplied by a fixed dispersion, in the simulator's independent
scenarios, at study 5's count and rates, and on the grid and curve of D183. Coverage is by
listing every table, as in the two sections above; then each scenario is drawn from
`sim.Scenario.sample` at a seed the script holds, and every interval is computed in full
on every draw by code that does not share the listing's, which checks the listing and
gives the widths. The profile's rows are read from D183's record and are not changed: the
interval is under nominal with its model true, and the page says so first. Every world
carries the floor and `lacuna.floor`'s reading of each interval against `union_bound`. It
reads `artifacts/robustness/two-list-exact-coverage.json`, edits none, and writes
`artifacts/robustness/two-list-alt-intervals.json`, `docs/TWO-LIST-ALT-INTERVALS.md`,
where the figures are, and the lines between two markers under point 5 of
`docs/SIM-FINDINGS.md`. No estimator is added or changed, and none of the intervals is
adopted. A clone reruns it:

```bash
make two-list-alt-intervals-check  # every part again; tens of minutes of one processor
PYTHONPATH=src uv run python scripts/two_list_alt_intervals.py --check --quick   # pins, page, quoted lines, the first scenario; seconds
```

`tests/test_two_list_alt_intervals.py` runs the quick check, holds the listing to the
intervals computed in full on every table of a small count, holds the inverted test to
its guarantee given any two list sizes, and holds the profile's rows to D183's and to
being under nominal. The full `--check` is not in `make validate`. The listing moves with
no seed; the draws are compared within a stated slack of covered draws (D169).

## Those other intervals when the two lists depend on each other (D222, post hoc)

D208's page says it shows nothing where the two lists depend on each other, and D193 lists
only the profile interval there. `scripts/two_list_alt_dependence.py` lists D208's four
intervals and the profile's cutoff multiplied by a fixed dispersion in D193's kind of
world: study 5's two rates held as margins and an odds ratio between the lists moved over
a part of D193's grid, at study 5's count and two smaller ones, and the simulator's three
scenarios in which the env diff is not independent of the rest. The intervals and their
table verdicts are imported from D208's script; only the probability of a table changes.
At one small count both ends of every interval are computed on every table, which gives
exact widths and lower ends for any world and checks the listing. Then tables are drawn
at a seed the script holds and every interval is computed in full on each. Every world
carries the floor and `lacuna.floor`'s reading of each interval against `union_bound`. It
reads `artifacts/robustness/two-list-exact-coverage.json`,
`artifacts/robustness/two-list-dependence.json` and
`artifacts/robustness/two-list-alt-intervals.json`, edits none, and writes
`artifacts/robustness/two-list-alt-dependence.json`, `docs/TWO-LIST-ALT-DEPENDENCE.md`,
where the figures are, and the lines between two markers under point 5 of
`docs/SIM-FINDINGS.md`. No estimator is added or changed, and none of the intervals is
adopted. A clone reruns it:

```bash
make two-list-alt-dependence-check  # every part again; tens of minutes of one processor
PYTHONPATH=src uv run python scripts/two_list_alt_dependence.py --check --quick   # pins, page, quoted lines, D193's and D208's rows, one small world; seconds
```

`tests/test_two_list_alt_dependence.py` runs the quick check, holds the listing with
dependent cells to the intervals computed in full on every table of a small count and to
D208's listing when the cells are independent, holds the profile's rows to D193's, and
holds the summary and the page's conditional sentences to the rows. The full `--check` is
not in `make validate`. The listing moves with no seed; the draws are compared within a
stated slack of covered draws (D169).

## The top of the profile in D183's listing (D234, post hoc)

D222 found D183's listing placing a few tables otherwise than the library, because the
listing takes the top of the profile from five whole counts, and left open what that means
for D183's figures. `scripts/two_list_profile_peak_audit.py` counts how often the top is
outside those counts, corrects the listing with a bounded walk to the top, gives every
table the two listings disagree on (at the counts it names) to the library, and builds
each of the five records that use the listing (D183, D193, D208, D210, D222) again in
memory with the corrected one, comparing leaf by leaf with the files. It edits none of
those scripts, records or pages; the rebuilt records go to a scratch folder outside
`artifacts/`. It writes `artifacts/robustness/two-list-profile-peak-audit.json` and
`docs/TWO-LIST-PROFILE-PEAK-AUDIT.md`, where the figures and the owner's options are.
Nothing is adopted. A clone reruns it:

```bash
make two-list-profile-peak-audit-check SCRATCH=/tmp/peak-audit  # every part again; tens of minutes of one processor
PYTHONPATH=src uv run python scripts/two_list_profile_peak_audit.py --check --quick   # pins, page, the small count; seconds
```

`tests/test_two_list_profile_peak_audit.py` runs the quick check, holds the walk to every
whole count on every table of a small count, holds the tables at 30 actions to D222's and
to the library, and holds the corrected listing to D183's wherever no table differs.

## D234's whole check as one command (D252, post hoc)

D234's record (`artifacts/robustness/two-list-profile-peak-audit.json`) was assembled from
parts, and its whole check had not been run as one command. A run begun in the twelfth
wave did not end before its branch was written and could not be recorded (D247); the one
file it left, `tests/fixtures/repro/two_list_profile_peak_d233_vs_rebuilt_d183.json`, is
kept. One run that ended is recorded in
`tests/fixtures/repro/two_list_profile_peak_full_check.json` and
`docs/TWO-LIST-PROFILE-PEAK-FULL-CHECK.md`, both written by
`scripts/two_list_profile_peak_full_check.py --record` from the run's two files of output
and its scratch folder: the commit, the exit status and last line, the processor time, the
hash of each rebuilt record, D233's figures against the rebuilt D183, and D234's
consequences and options copied from its record. The rebuilt records are not in the tree;
`tests/fixtures/repro/two_list_profile_peak_full_check_rebuilt_leaves.json` holds the
leaves by which each differs from the record on file, and the check makes them again from
those and holds their hashes.

```bash
make two-list-profile-peak-audit-check SCRATCH=/tmp/peak-audit   # the run itself; one processor, see the page for its time
make two-list-profile-peak-full-check                            # the record of that run held; runs nothing of the audit again; seconds
make two-list-profile-peak-full-check SCRATCH=/tmp/peak-audit    # the same, held to the folder of another run
```

The record is of its commit: the check says `current` or `of an earlier tree`, and fails
on the second only with `--require-current`. `tests/test_two_list_profile_peak_full_check.py`
holds the record, the page and the leaves. Neither target is in `make validate`.

## The printed statistical claims against the later records and the floor ledgers (D243, post hoc)

`scripts/statistical_claim_audit.py` reads committed records and computes no coverage. It
sets each coverage the paper's limitations, the README's generated block and
`MEASUREMENT_CARD.json` print from D183's listing beside the library's figure and the
floor of its world (D233's record), counts the figures that rounding or the library would
put on the other side of the nominal level or the bar, says what the zero on D222's page
is a gap between, and gives each simulated coverage of the README's Status section the
floor ledgers' reading of the cell it quotes (D125, D235) or the reason there is none. It
writes `tests/fixtures/repro/statistical_claim_audit.json`,
`docs/STATISTICAL-CLAIM-AUDIT.md` and one generated block of the README. The card and
the paper's source are not edited: D234's record pins the card whole. A clone reruns it:

```bash
make statistical-claim-audit-check                 # seconds
make statistical-claim-audit MEASURE=1             # part 3's gap before rounding again; minutes, one process
```

`tests/test_statistical_claim_audit.py` holds the record, the page, the block and the
card's block to the records they are read from.

## The owner's open choices as packets (D258, post hoc)

```sh
make owner-decision-packets         # writes the record and docs/OWNER-DECISION-PACKETS.md; seconds
make owner-decision-packets-check   # both made again and compared
make owner-decision-status          # is each choice still open; which later entries name it
uv run python scripts/owner_decision_packets.py --packet D241.2   # one packet
```

Reads `docs/DECISIONS.md`, the scan (tracked files plus untracked run records) and the records that would hold an adoption.
No network, no figure computed, nothing adopted. The record names files and holds no hash,
so it is stale only when the set of files that pin an edited file changes, or an entry's
line for the owner does.

## Two figures of D159's artifact that a BLAS kernel moves (D169, post hoc)

`artifacts/robustness/study5-dependence-setaside.json` (D159) is the file one OpenBLAS
kernel gives. Two of its cells, `set_aside_against_sessions.p_one_sided` in `s1` and in
`s2`, come from a sealed function that counts a permutation tied with the observed
statistic by the last bit of two matrix products, and another kernel counts another
number of the ties. `scripts/study5_dependence2_kernels.py` makes the count in whole
numbers, which no kernel changes, and gives for each cell the p-value with every tie
counted and with none. The record is
`tests/fixtures/repro/study5_dependence2_kernels.json`: its `cells` hold the ties and
the envelopes, its `kernels` what each kernel of one machine gave on the date it names.
A clone checks the exact part with

```bash
PYTHONPATH=src uv run python scripts/study5_dependence2_kernels.py --check
```

and `--kernels` makes the kernel runs again on the machine at hand.
`tests/test_study5_dependence2.py` compares every cell of the artifact with what the
script writes on the machine that runs it, and holds those two to their envelopes; so
does `tests/test_study5_dependence.py` for one figure of D145's artifact that has a
single tie and that no kernel tried has moved. Not checked: an arm64 machine, macOS,
another numpy, a BLAS that is not OpenBLAS, and CI.

Those were tried afterwards, on GitHub's hosted runners and not on a machine of the
project's (D179, post hoc): `tests/fixtures/repro/study5_dependence2_envs.json` is the
record, `scripts/study5_dependence2_envs.py --check` reads it, and
`.github/workflows/kernel-envelope.yml`, which is no gate, makes the runs again.

One of those environments gave two values of one figure in one process. Why, and what it
does to the pin (D189, post hoc): `tests/fixtures/repro/study5_dependence2_repeat.json` is
the record, `scripts/study5_dependence2_repeat.py --check` reads it, `--observe` makes the
measurement in the interpreter at hand, and `.github/workflows/kernel-repeat.yml`, started
by hand and no gate, makes the hosted runs again. On Accelerate and on MKL not told a
code path the figure follows where the buffers begin in memory and cannot be pinned; on
OpenBLAS it does not move, and the committed record's pin stands.

What the tolerance those entries leave to the owner would do, measured and not applied
(D207, post hoc): `scripts/study5_dependence2_tolerance.py --patch` prints the one line,
`--observe` runs the sealed text with that expression replaced in memory, in the
interpreter at hand, and writes nothing; `tests/fixtures/repro/study5_dependence2_tolerance.json`
is the record of the hosted runs, `--check` reads it, and
`.github/workflows/kernel-tolerance.yml`, started by hand and no gate, makes them again.
The sealed file is not edited, and the committed figures are as they were.

## `uv.lock` against the lock file study 5 registered (D171, post hoc)

The registration gives a SHA-256 for `uv.lock`, and this tree's file has another: the
project was renamed for packaging (D95), versioned (D100), and `pyyaml` joined the `dev`
group (D163). The registered hash is left as it is. `scripts/study5_lock_envelope.py` reads
the two files and writes what separates them to
`tests/fixtures/repro/study5_lock_envelope.json`:

```bash
uv run python scripts/study5_lock_envelope.py --check
```

The record carries the lines that differ, so the registered file is rebuilt from this
tree's file and the record, and its hash compared with the registered one; a clone with no
tags runs the check the same way, and a clone with the tag `prereg-study5` also reads the
file there. What the record holds (`tests/test_study5_lock_envelope.py` holds it to the
script, in `make test`):

- `packages_outside_the_project`: every locked package is the same on both sides, with
  its version, source, archive hashes and dependencies; `header` likewise.
- `project.differences`: what differs in the project's own table, each with the entry
  that made it.
- `project.added_to_a_group`: the package a group gained, that it was locked the same at
  registration, and that no registered script or file under `src/lacuna` imports it.
- `installs`: the packages the base, each extra and each group resolve from, on both
  sides, every marker taken together.
- `envelope`: whether all of that is inside what the script allows. A change of another
  kind (a version, an archive hash, a runtime dependency, an extra) is outside and fails
  the test until `docs/DECISIONS.md` has an entry for it.

Not said by it: which interpreter, BLAS kernel or machine an install lands on (the
sections above are about those), anything about the rig's images, which install from
`rig/requirements.txt`, or what `uv sync` puts on one machine.

## The card's floor rows, tried in a copy (D256, post hoc)

`scripts/card_floor_block_consequences.py` adopts nothing. It copies the tracked files to
a scratch folder and, there only, adds a block of the library's figures and the floor rows
to the card's `two_list_exact` (every figure from D233's record), writes the card with the
copy's `make_card.py`, and takes each of the two routes D243 put to the owner: D234's
whole-file pin of the card written again, or narrowed to the cells D234 copies. After each
step it runs the tree's own focused checks in the copy and records which fail. It also
follows, from the card, every tracked file that holds another's sha256.

```
make card-floor-block-consequences                 # about a minute, one process
make card-floor-block-consequences-check           # the same, compared byte for byte
```

It writes `tests/fixtures/repro/card_floor_block_consequences.json` and
`docs/CARD-FLOOR-BLOCK-CONSEQUENCES.md` and no other file of the tree.
`tests/test_card_floor_block_consequences.py` holds the record's pins, its page and its
block inside `make test`, and that nothing of the prototype is in the tree; it does not
make the copy. Not run by it: D234's record or D245's built again (one leaf of each is
written in the copy), the dataset, the paper, a release holder.

## The commits of a branch over its base, for a report of an integration (D263, post hoc)

```sh
make integration-counts-place BASE=<the commit the branch was cut from> REPORT=<the report, anywhere>  # write and check; TIP=<ref> for a tip other than HEAD
make integration-counts-check BASE=<the same> REPORT=<the report, anywhere>                           # exit 1 if the report is not git's
make integration-counts-record-check                                                                 # the two past ranges of the record, counted again
```

The first command inserts the block after the report's first heading, or replaces the one
generated block, writing atomically only if the whole resulting report passes; it rereads
and checks the file. Run it after the last commit and before handoff. The block also names
every failed validate run recorded under `tests/fixtures/ci/runs/` whose commit is inside
the counted range; each red is of its own run and commit, not a verdict on the tip. A run
never recorded cannot be inferred offline. The tree keeps counts only for fixed commit
ranges (`tests/fixtures/repro/integration_counts.json`); nothing counts to a moving branch
name. Shallow and non-ancestral counts refuse with exit 2. The check reads three forms of
typed count and prints other mentions as not judged.

## What a clone cannot regenerate

- The live episodes (`artifacts/episodes/`) and the study-5 rig runs came from models
  and containers; they are recorded, and the replays and analyses read the records.
- The raw rig runs (`artifacts/rig/runs/`) are not in the repository; their summaries
  are.
- The simulator sweep (`make sim`) and the analysis scripts other than the ones above
  are not rerun by `make repro-fresh`. Each writes the artifact its docstring names.
